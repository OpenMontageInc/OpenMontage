#!/usr/bin/env python3
"""scripts/kaggle_live_smoke.py — живой тест Kaggle-моста (P1.11, условный).

Запускается ТОЛЬКО если заданы KAGGLE_USERNAME и KAGGLE_KEY и kaggle CLI
работает. Иначе честно пишет «pending: нет ключей» и НЕ имитирует результат.

Что делает:
  1. Проверяет наличие ключей (имена переменных, не значения).
  2. Генерирует картинку через `kaggle_image` (mock=False).
  3. Генерирует 4–5-секундный клип через `kaggle_video` (mock=False).
  4. Пишет результат в docs/KAGGLE_LIVE_REPORT.md (без секретов).

Внимание: расходует квоту Kaggle. Не запускать в CI.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

REPORT = REPO_ROOT / "docs" / "KAGGLE_LIVE_REPORT.md"
OUT_DIR = REPO_ROOT / "projects" / "kaggle-live-smoke"


def _has_credentials() -> bool:
    return bool(os.environ.get("KAGGLE_USERNAME")) and bool(os.environ.get("KAGGLE_KEY"))


def _write_report(lines: list[str]) -> None:
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    now = datetime.now(timezone.utc).isoformat()
    if not _has_credentials():
        _write_report([
            "# Kaggle live smoke report",
            "",
            f"- дата: {now}",
            "- статус: **pending: нет ключей** (KAGGLE_USERNAME / KAGGLE_KEY не заданы)",
            "- результат не имитируется (правило GOAL_FULL).",
        ])
        print("pending: нет ключей")
        return 0

    from tools.graphics.kaggle_image import KaggleImage
    from tools.graphics.kaggle_video import KaggleVideo

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    image_path = OUT_DIR / "assets" / "images" / "smoke_image.png"
    video_path = OUT_DIR / "assets" / "video" / "smoke_clip.mp4"

    lines = [
        "# Kaggle live smoke report",
        "",
        f"- дата: {now}",
        "- ключи: заданы (KAGGLE_USERNAME / KAGGLE_KEY; значения не пишутся)",
        "",
    ]

    print("1/2 kaggle_image ...")
    img = KaggleImage().execute({
        "prompt": "a harbor at dawn, cinematic",
        "output_path": str(image_path),
        "width": 512, "height": 512, "seed": 7,
    })
    lines.append(f"- kaggle_image: {'OK' if img.success else 'FAIL'} ({img.error or image_path})")

    print("2/2 kaggle_video ...")
    vid = KaggleVideo().execute({
        "prompt": "waves on a harbor at dawn",
        "output_path": str(video_path),
        "duration_seconds": 5, "seed": 7,
    })
    lines.append(f"- kaggle_video: {'OK' if vid.success else 'FAIL'} ({vid.error or video_path})")

    ok = img.success and vid.success
    lines += ["", f"- итог: {'PASS' if ok else 'FAIL'}"]
    _write_report(lines)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
