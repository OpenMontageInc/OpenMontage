"""Live test for the Kaggle bridge.

Runs a single mock-free generation (one image + one clip) through
``kaggle_image`` and ``kaggle_video`` against a real Kaggle kernel.

This script is NOT run automatically and MUST NOT be run without Kaggle
credentials.  If KAGGLE_USERNAME / KAGGLE_KEY are absent it prints a short
notice and exits 0 — no generation, no quota spend, no silent substitution.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.graphics.kaggle_image import KaggleImage  # noqa: E402
from tools.graphics.kaggle_video import KaggleVideo  # noqa: E402

OUT_DIR = Path("/tmp/opencode/kaggle-live-test")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> int:
    username = os.environ.get("KAGGLE_USERNAME", "").strip()
    key = os.environ.get("KAGGLE_KEY", "").strip()

    if not username or not key:
        print(
            "kaggle-live-test: SKIPPED — KAGGLE_USERNAME / KAGGLE_KEY not set. "
            "Add them to .env to run a real Kaggle kernel. No generation was performed."
        )
        return 0

    print("kaggle-live-test: running real Kaggle generation (quota will be consumed).")

    img_result = KaggleImage().execute(
        {
            "prompt": "a cinematic harbor at dawn, 35mm film grain",
            "output_path": str(OUT_DIR / "live_image.png"),
            "seed": 42,
            "width": 1024,
            "height": 768,
            # mock не передаётся — реальный путь через Kaggle API.
        }
    )
    print("image:", img_result.success, img_result.error or img_result.data.get("output"))

    vid_result = KaggleVideo().execute(
        {
            "prompt": "cinematic harbor at dawn, slow waves, 35mm film grain",
            "output_path": str(OUT_DIR / "live_clip.mp4"),
            "seed": 42,
            "duration_seconds": 5,
            "width": 768,
            "height": 512,
        }
    )
    print("video:", vid_result.success, vid_result.error or vid_result.data.get("output"))

    if not (img_result.success and vid_result.success):
        return 1
    print("kaggle-live-test: OK — image + clip produced via Kaggle kernels.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
