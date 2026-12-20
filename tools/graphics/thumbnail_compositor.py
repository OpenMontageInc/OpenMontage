"""Pillow-based Vietnamese thumbnail text compositor.

Renders sharp <=3-word Vietnamese diacritic overlays onto clean background
thumbnails inside platform safe-zones (9:16 Shorts cover or 16:9 YouTube
landscape) without modifying the source background image.
"""

from __future__ import annotations

import os
import time
import unicodedata
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1280, 720),
}

_REPO_ROOT = Path(__file__).resolve().parents[2]
_TEXT_FILL = (255, 224, 72, 255)
_STROKE_FILL = (0, 0, 0, 255)
_SHADOW_FILL = (0, 0, 0, 210)


def _resolve_font_path(font_path: Path | str | None) -> Path:
    if font_path is not None:
        explicit = Path(font_path)
        if not explicit.is_file():
            raise FileNotFoundError(f"Font file not found: {explicit}")
        return explicit

    candidates: list[Path] = [
        _REPO_ROOT / "assets" / "fonts" / "BeVietnamPro-ExtraBold.ttf",
        _REPO_ROOT / "assets" / "fonts" / "NotoSans-Bold.ttf",
    ]
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    candidates.extend(
        [
            win_fonts / "arialbd.ttf",
            win_fonts / "segoeuib.ttf",
            win_fonts / "tahomabd.ttf",
            win_fonts / "tahoma.ttf",
            win_fonts / "arial.ttf",
            Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    raise FileNotFoundError(
        "No bold Vietnamese-capable TrueType font found. Provide font_path or "
        "place BeVietnamPro-ExtraBold.ttf / NotoSans-Bold.ttf in assets/fonts/."
    )


def _candidate_lines(words: list[str]) -> list[str]:
    options = [" ".join(words)]
    if len(words) >= 2:
        for split_idx in range(1, len(words)):
            options.append(f"{' '.join(words[:split_idx])}\n{' '.join(words[split_idx:])}")
    return options


def _fit_text_layout(
    draw: ImageDraw.ImageDraw,
    words: list[str],
    font_path: Path,
    max_w: int,
    max_h: int,
    start_size: int,
    min_size: int = 36,
) -> tuple[str, ImageFont.FreeTypeFont, int, tuple[int, int, int, int]]:
    line_candidates = _candidate_lines(words)
    best: tuple[str, ImageFont.FreeTypeFont, int, tuple[int, int, int, int]] | None = None

    for size in range(start_size, min_size - 1, -4):
        font = ImageFont.truetype(str(font_path), size=size)
        stroke_w = max(5, size // 12)
        spacing = max(6, size // 8)
        for text_block in line_candidates:
            bbox = draw.multiline_textbbox(
                (0, 0),
                text_block,
                font=font,
                spacing=spacing,
                align="center",
                stroke_width=stroke_w,
            )
            w = bbox[2] - bbox[0]
            h = bbox[3] - bbox[1]
            if w <= max_w and h <= max_h:
                return text_block, font, stroke_w, bbox
            if best is None:
                best = (text_block, font, stroke_w, bbox)

    if best is not None:
        return best
    font = ImageFont.truetype(str(font_path), size=min_size)
    stroke_w = max(4, min_size // 12)
    text_block = " ".join(words)
    bbox = draw.multiline_textbbox(
        (0, 0), text_block, font=font, align="center", stroke_width=stroke_w
    )
    return text_block, font, stroke_w, bbox


def composite_thumbnail(
    bg_image_path: Path | str,
    thumbnail_text: str,
    output_path: Path | str,
    aspect_ratio: str = "9:16",
    font_path: Path | str | None = None,
) -> Path:
    """Overlay <=3-word Vietnamese text onto bg_image_path inside platform safe-zone."""
    if aspect_ratio not in ASPECT_DIMENSIONS:
        raise ValueError(
            f"Unsupported aspect_ratio {aspect_ratio!r}; expected '9:16' or '16:9'."
        )

    normalized_text = unicodedata.normalize("NFC", thumbnail_text or "").strip()
    words = [w for w in normalized_text.split() if w]
    if not words or len(words) > 3:
        raise ValueError(
            f"thumbnail_text must contain 1 to 3 words (got {len(words)}: {normalized_text!r})."
        )

    bg_path = Path(bg_image_path)
    if not bg_path.is_file():
        raise FileNotFoundError(f"Background image not found: {bg_path}")

    resolved_font = _resolve_font_path(font_path)
    target_w, target_h = ASPECT_DIMENSIONS[aspect_ratio]

    with Image.open(bg_path) as src_img:
        canvas = ImageOps.fit(
            src_img.convert("RGBA"),
            (target_w, target_h),
            method=Image.Resampling.LANCZOS,
        )

    if aspect_ratio == "9:16":
        safe_x0, safe_y0 = int(target_w * 0.08), int(target_h * 0.14)
        safe_x1, safe_y1 = int(target_w * 0.92), int(target_h * 0.42)
        align = "center"
        start_size = 136
    else:
        safe_x0, safe_y0 = int(target_w * 0.06), int(target_h * 0.58)
        safe_x1, safe_y1 = int(target_w * 0.78), int(target_h * 0.88)
        align = "left"
        start_size = 108

    blur_pad = 24
    inner_w = max(100, (safe_x1 - safe_x0) - 2 * blur_pad)
    inner_h = max(60, (safe_y1 - safe_y0) - 2 * blur_pad)

    measure_draw = ImageDraw.Draw(canvas)
    text_block, font, stroke_w, bbox = _fit_text_layout(
        measure_draw,
        words,
        resolved_font,
        max_w=inner_w,
        max_h=inner_h,
        start_size=start_size,
    )
    spacing = max(6, font.size // 8)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]

    if align == "center":
        origin_x = (safe_x0 + safe_x1 - text_w) // 2 - bbox[0]
    else:
        origin_x = safe_x0 + blur_pad - bbox[0]
    origin_y = (safe_y0 + safe_y1 - text_h) // 2 - bbox[1]

    shadow_layer = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow_layer)
    shadow_offset_y = max(4, font.size // 16)
    shadow_draw.multiline_text(
        (origin_x, origin_y + shadow_offset_y),
        text_block,
        font=font,
        fill=_SHADOW_FILL,
        spacing=spacing,
        align=align,
        stroke_width=stroke_w,
        stroke_fill=_SHADOW_FILL,
    )
    shadow_layer = shadow_layer.filter(
        ImageFilter.GaussianBlur(radius=max(4, min(10, font.size // 16)))
    )

    text_layer = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    text_draw = ImageDraw.Draw(text_layer)
    text_draw.multiline_text(
        (origin_x, origin_y),
        text_block,
        font=font,
        fill=_TEXT_FILL,
        spacing=spacing,
        align=align,
        stroke_width=stroke_w,
        stroke_fill=_STROKE_FILL,
    )

    composed = Image.alpha_composite(canvas, shadow_layer)
    composed = Image.alpha_composite(composed, text_layer)

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    composed.convert("RGB").save(out_path, format="PNG")
    return out_path


class ThumbnailCompositor(BaseTool):
    name = "thumbnail_compositor"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "graphics"
    provider = "pillow"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:PIL"]
    install_instructions = "Install Pillow (`pip install Pillow`)."
    agent_skills = []

    capabilities = ["composite_thumbnail", "vietnamese_text_overlay"]
    best_for = [
        "compositing sharp Vietnamese diacritic text onto clean thumbnail backgrounds",
        "safe-zone Shorts (9:16) and YouTube (16:9) thumbnail finishing",
    ]
    not_good_for = ["generating background artwork (use muse2api_image)"]

    input_schema = {
        "type": "object",
        "required": ["bg_image_path", "thumbnail_text", "output_path"],
        "properties": {
            "bg_image_path": {
                "type": "string",
                "description": "Path to clean background image (left untouched on disk)",
            },
            "thumbnail_text": {
                "type": "string",
                "description": "1 to 3 words of Vietnamese/English overlay text",
            },
            "output_path": {
                "type": "string",
                "description": "Destination PNG path for finished thumbnail",
            },
            "aspect_ratio": {
                "type": "string",
                "enum": ["9:16", "16:9"],
                "default": "9:16",
                "description": "Target canvas dimensions (9:16 -> 1080x1920, 16:9 -> 1280x720)",
            },
            "font_path": {
                "type": "string",
                "description": "Optional explicit path to a bold TrueType font",
            },
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "output": {"type": "string"},
            "output_path": {"type": "string"},
            "aspect_ratio": {"type": "string"},
            "width": {"type": "integer"},
            "height": {"type": "integer"},
            "thumbnail_text": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=50, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = [
        "bg_image_path",
        "thumbnail_text",
        "aspect_ratio",
        "font_path",
    ]
    side_effects = ["writes composited PNG image to output_path"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        bg_image_path = inputs.get("bg_image_path")
        thumbnail_text = inputs.get("thumbnail_text")
        output_path = inputs.get("output_path")
        aspect_ratio = str(inputs.get("aspect_ratio") or "9:16")
        font_path = inputs.get("font_path")

        if not bg_image_path or thumbnail_text is None or not output_path:
            return ToolResult(
                success=False,
                error="Missing required inputs: 'bg_image_path', 'thumbnail_text', and 'output_path'.",
            )

        try:
            saved = composite_thumbnail(
                bg_image_path=str(bg_image_path),
                thumbnail_text=str(thumbnail_text),
                output_path=str(output_path),
                aspect_ratio=aspect_ratio,
                font_path=str(font_path) if font_path else None,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=f"thumbnail_compositor failed: {exc}",
                duration_seconds=round(time.monotonic() - started, 4),
            )

        width, height = ASPECT_DIMENSIONS[aspect_ratio]
        return ToolResult(
            success=True,
            data={
                "output": str(saved),
                "output_path": str(saved),
                "aspect_ratio": aspect_ratio,
                "width": width,
                "height": height,
                "thumbnail_text": unicodedata.normalize(
                    "NFC", str(thumbnail_text)
                ).strip(),
            },
            artifacts=[str(saved)],
            cost_usd=0.0,
            duration_seconds=round(time.monotonic() - started, 4),
        )
