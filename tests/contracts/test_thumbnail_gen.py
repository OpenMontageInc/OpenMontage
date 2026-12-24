"""Контрактные тесты thumbnail_gen (Pillow): размер, формат, контраст."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.graphics.thumbnail_gen import (
    HEIGHT,
    MIN_CONTRAST,
    WIDTH,
    ThumbnailGen,
    contrast_ratio,
)


class TestContract:
    def test_identity(self):
        tool = ThumbnailGen()
        assert tool.name == "thumbnail_gen"
        assert tool.capability == "thumbnail_generation"
        assert tool.runtime.value == "local"
        assert "title" in tool.input_schema["required"]

    def test_registry_discovers(self, isolated_tool_registry):
        isolated_tool_registry.discover()
        assert isolated_tool_registry.get("thumbnail_gen") is not None


class TestRender:
    @pytest.mark.parametrize("layout", ["left", "center", "band"])
    def test_output_is_1280x720_png(self, tmp_path, layout):
        out = tmp_path / "thumb.png"
        result = ThumbnailGen().execute(
            {"title": "Как это работает", "subtitle": "демо", "layout": layout,
             "output_path": str(out)}
        )
        assert result.success, result.error
        assert out.exists()

        from PIL import Image

        with Image.open(out) as img:
            assert img.size == (WIDTH, HEIGHT) == (1280, 720)
            assert img.format == "PNG"
        assert result.data["layout"] == layout
        assert result.data["width"] == 1280
        assert result.data["height"] == 720

    def test_contrast_checked_and_ok(self, tmp_path):
        # Тёмный фон + белый текст: высокий контраст.
        result = ThumbnailGen().execute(
            {"title": "Контраст", "background_color": "#0F172A",
             "text_color": "#FFFFFF", "output_path": str(tmp_path / "t.png")}
        )
        assert result.success, result.error
        assert result.data["contrast_ratio"] >= MIN_CONTRAST
        assert result.data["contrast_ok"] is True

    def test_low_contrast_text_is_auto_corrected(self, tmp_path):
        # Серый текст на сером фоне: должно быть исправлено на чёрный/белый.
        result = ThumbnailGen().execute(
            {"title": "Плохой контраст", "background_color": "#808080",
             "text_color": "#7F7F7F", "output_path": str(tmp_path / "t.png")}
        )
        assert result.success, result.error
        assert result.data["contrast_ratio"] >= MIN_CONTRAST
        assert result.data["text_color"] in ("#000000", "#FFFFFF")

    def test_playbook_colors_applied(self, tmp_path):
        result = ThumbnailGen().execute(
            {"title": "Плейбук", "playbook": "clean-professional",
             "output_path": str(tmp_path / "t.png")}
        )
        assert result.success, result.error
        assert result.data["background_color"] == "#FFFFFF"  # из clean-professional

    def test_unknown_layout_fails(self, tmp_path):
        result = ThumbnailGen().execute(
            {"title": "x", "layout": "nope", "output_path": str(tmp_path / "t.png")}
        )
        assert result.success is False
        assert "раскладка" in (result.error or "") or "layout" in (result.error or "")


class TestContrastMath:
    def test_black_on_white_is_max(self):
        assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0, abs=0.01)

    def test_same_color_is_one(self):
        assert contrast_ratio("#123456", "#123456") == pytest.approx(1.0)
