"""Контрактные тесты рендера Kaggle kernel-скрипта (P1.11).

Проверяет, что шаблон kaggle/kernel_template.py находится (регрессия: путь
раньше вёл в tools/kaggle вместо корневого kaggle/) и что параметры
подставляются.
"""

from __future__ import annotations

from tools.graphics._kaggle_kernel import TEMPLATE_PATH, render_kernel


def test_template_path_resolves_to_repo_kaggle_dir():
    assert TEMPLATE_PATH.is_file(), f"шаблон не найден: {TEMPLATE_PATH}"
    assert TEMPLATE_PATH.parent.name == "kaggle"
    assert "tools" not in TEMPLATE_PATH.parts


def test_render_kernel_substitutes_parameters():
    script = render_kernel(
        kind="image",
        prompt="a harbor at dawn",
        width=512,
        height=512,
        seed=7,
        num_inference_steps=4,
        guidance_scale=3.0,
        model="flux-dev",
    )
    assert "a harbor at dawn" in script
    assert "KIND = \"image\"" in script
    assert "WIDTH = 512" in script
    assert "SEED = 7" in script
    assert "{{" not in script  # все плейсхолдеры подставлены


def test_render_kernel_video_parameters():
    script = render_kernel(
        kind="video",
        prompt="waves",
        duration_seconds=5,
        fps=24,
        model="ltx-2",
    )
    assert "KIND = \"video\"" in script
    assert "DURATION_SECONDS = 5" in script
    assert "FPS = 24" in script
