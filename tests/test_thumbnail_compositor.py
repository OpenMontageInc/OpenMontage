"""Tests for tools.graphics.thumbnail_compositor."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageChops

from tools.base_tool import ToolRuntime
from tools.graphics.thumbnail_compositor import (
    ThumbnailCompositor,
    composite_thumbnail,
)
from tools.tool_registry import registry


def _make_solid_bg(path: Path, size: tuple[int, int], color: tuple[int, int, int] = (24, 48, 84)) -> bytes:
    img = Image.new("RGB", size, color)
    img.save(path, format="PNG")
    return path.read_bytes()


def test_composite_thumbnail_9_16_and_16_9_vietnamese_diacritics(tmp_path: Path) -> None:
    # 9:16 vertical Shorts thumbnail
    bg_916 = tmp_path / "thumbnail_bg_916.png"
    out_916 = tmp_path / "thumbnail_916.png"
    bg_916_bytes = _make_solid_bg(bg_916, (1080, 1920))

    saved_916 = composite_thumbnail(
        bg_image_path=bg_916,
        thumbnail_text="CƠM CHIÊN GIÒN",
        output_path=out_916,
        aspect_ratio="9:16",
    )
    assert saved_916 == out_916
    assert out_916.is_file()
    assert bg_916.read_bytes() == bg_916_bytes

    with Image.open(bg_916) as bg_img, Image.open(out_916) as out_img:
        assert out_img.size == (1080, 1920)
        diff = ImageChops.difference(bg_img.convert("RGB"), out_img.convert("RGB"))
        bbox = diff.getbbox()
        assert bbox is not None, "Expected rendered Vietnamese text pixels"
        # Confirm text stays inside 9:16 upper-middle safe-zone (clear of bottom Shorts UI)
        left, top, right, bottom = bbox
        assert left >= int(1080 * 0.04)
        assert right <= int(1080 * 0.96)
        assert top >= int(1920 * 0.08)
        assert bottom <= int(1920 * 0.50)

    # 16:9 horizontal thumbnail
    bg_169 = tmp_path / "thumbnail_bg_169.png"
    out_169 = tmp_path / "thumbnail_169.png"
    bg_169_bytes = _make_solid_bg(bg_169, (1280, 720))

    saved_169 = composite_thumbnail(
        bg_image_path=bg_169,
        thumbnail_text="CƠM CHIÊN GIÒN",
        output_path=out_169,
        aspect_ratio="16:9",
    )
    assert saved_169 == out_169
    assert out_169.is_file()
    assert bg_169.read_bytes() == bg_169_bytes

    with Image.open(bg_169) as bg_img, Image.open(out_169) as out_img:
        assert out_img.size == (1280, 720)
        diff = ImageChops.difference(bg_img.convert("RGB"), out_img.convert("RGB"))
        bbox = diff.getbbox()
        assert bbox is not None, "Expected rendered Vietnamese text pixels"
        left, top, right, bottom = bbox
        assert left >= int(1280 * 0.04)
        assert right <= int(1280 * 0.85)
        assert top >= int(720 * 0.50)
        assert bottom <= int(720 * 0.94)


def test_composite_thumbnail_rejects_invalid_text_and_aspect_ratio(tmp_path: Path) -> None:
    bg = tmp_path / "bg.png"
    _make_solid_bg(bg, (1080, 1920))

    with pytest.raises(ValueError):
        composite_thumbnail(bg, "BỐN TỪ QUÁ DÀI", tmp_path / "out1.png")

    with pytest.raises(ValueError):
        composite_thumbnail(bg, "   ", tmp_path / "out2.png")

    with pytest.raises(ValueError):
        composite_thumbnail(bg, "GIÒN RỤM", tmp_path / "out3.png", aspect_ratio="4:3")


def test_thumbnail_compositor_tool_registered_in_registry(tmp_path: Path) -> None:
    registry.discover()
    tool = registry.get("thumbnail_compositor")
    assert tool is not None
    assert isinstance(tool, ThumbnailCompositor)
    assert tool.name == "thumbnail_compositor"
    assert tool.capability == "graphics"
    assert tool.provider == "pillow"
    assert tool.runtime == ToolRuntime.LOCAL
    assert tool.agent_skills == []

    bg = tmp_path / "thumbnail_bg.png"
    out = tmp_path / "thumbnail.png"
    _make_solid_bg(bg, (720, 1280))  # non-1080p input must still produce 1080x1920

    res = tool.execute(
        {
            "bg_image_path": str(bg),
            "thumbnail_text": "BÍ MẬT ĐỘNG",
            "output_path": str(out),
            "aspect_ratio": "9:16",
        }
    )
    assert res.success is True
    assert res.cost_usd == 0.0
    assert res.artifacts == [str(out)]
    with Image.open(out) as im:
        assert im.size == (1080, 1920)

    bad = tool.execute(
        {
            "bg_image_path": str(bg),
            "thumbnail_text": "MỘT HAI BA BỐN",
            "output_path": str(tmp_path / "bad.png"),
        }
    )
    assert bad.success is False
    assert bad.error
