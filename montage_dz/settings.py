"""Montage DZ — central settings and on-disk layout.

Montage DZ is the Algerian short-form advertising studio built on top of
OpenMontage. Everything the studio needs at runtime lives under one root so a
GitHub Actions runner can restore it from cache, and so no large media ever
lands in Git:

    montage_dz_data/
      brand_kit/        brand profile (name, CTA, price style, logo, palette)
      products/         drop a product photo folder here (see products/README.md)
      voice/            the licensed Algerian-Darja voice reference + profile
      jobs/             one workspace per produced video (renders, reports)
      qa/               quality-gate verdicts, one per job
      publishing/       publish queue, calendar, audit log
      analytics/        Algerian audience analytics snapshots
      research/         ad research corpus (what actually went viral)

Paths are env-overridable so CI can mount a persistent volume.
"""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent

# Repository-shipped, OFL-licensed Arabic typefaces (see brand/fonts/OFL-*.txt).
FONTS_DIR = PACKAGE_DIR / "brand" / "fonts"
# Noto Kufi Arabic covers the Arabic Presentation Forms block (FE70-FEFF) that
# arabic_reshaper emits. The shipped Cairo variable font does NOT — PIL then
# draws tofu boxes for every medial/initial form (verified with fontTools:
# 54 presentation-form codepoints missing vs 3 in Noto Kufi). So the default and
# display faces are both Noto Kufi until a coverage-complete Cairo static build
# is vendored.
DEFAULT_FONT = FONTS_DIR / "NotoKufiArabic[wght].ttf"
DISPLAY_FONT = FONTS_DIR / "NotoKufiArabic[wght].ttf"
# Kept for reference/tests; not used for rendering.
LEGACY_FONT = FONTS_DIR / "Cairo[slnt,wght].ttf"

# Repo-shipped creative knowledge (hook bank, ad teardowns, timing playbook).
KNOWLEDGE_DIR = PACKAGE_DIR / "knowledge"

DATA_ROOT = Path(
    os.environ.get("MONTAGE_DZ_DATA_DIR") or (REPO_ROOT / "montage_dz_data")
)

BRAND_KIT_DIR = DATA_ROOT / "brand_kit"
PRODUCTS_DIR = DATA_ROOT / "products"
VOICE_DIR = DATA_ROOT / "voice"
JOBS_DIR = DATA_ROOT / "jobs"
QA_DIR = DATA_ROOT / "qa"
PUBLISH_DIR = DATA_ROOT / "publishing"
ANALYTICS_DIR = DATA_ROOT / "analytics"
RESEARCH_DIR = DATA_ROOT / "research"

# --- Product defaults -------------------------------------------------------

VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30
TARGET_DURATION_SECONDS = 120  # the brief: ~2-minute product ads
MIN_DURATION_SECONDS = 55
MAX_DURATION_SECONDS = 180

# TikTok safe zone for 1080x1920 (see Montage DZ docs/knowledge/timing).
SAFE_TOP_PX = 220
SAFE_BOTTOM_PX = 360
SAFE_SIDE_PX = 90

# Burned captions default OFF: every frame already carries a large, stroked Darja
# headline (that IS the on-screen text). Burning a second copy of the same words
# as a caption pill adds clutter and buries the product. An SRT is still written
# next to each render so the platform's own caption track can be enabled.
BURN_CAPTIONS = os.environ.get("MONTAGE_DZ_BURN_CAPTIONS", "0") == "1"

# Loudness target for short-form platforms.
TARGET_LUFS = -14.0
# A CRF encode of designed Arabic frames with a slow Ken-Burns move lands near
# 0.010-0.016 bits-per-pixel-per-frame (measured: 722 kbps at CRF 16, 1080x1920).
# Below this floor the encode is genuinely starved (fine type smears on a phone).
MIN_BITS_PER_PIXEL = 0.009
TARGET_TRUE_PEAK_DB = -1.0

# --- Voice ------------------------------------------------------------------

# Fixed narrator identity. Every video, every day, uses the same cloned voice.
# See montage_dz/voices/README.md for how the reference is registered.
VOICE_PROFILE_ID = os.environ.get("MONTAGE_DZ_VOICE_PROFILE", "dz-narrator-v1")


def ensure_dirs() -> None:
    """Create the on-disk layout. Idempotent and safe to call anywhere."""
    for path in (
        BRAND_KIT_DIR,
        PRODUCTS_DIR,
        VOICE_DIR,
        JOBS_DIR,
        QA_DIR,
        PUBLISH_DIR,
        ANALYTICS_DIR,
        RESEARCH_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)


def data_root_status() -> dict:
    """Small health snapshot used by the CLI ``doctor`` command."""
    ensure_dirs()
    return {
        "data_root": str(DATA_ROOT),
        "exists": DATA_ROOT.exists(),
        "brand_kit": str(BRAND_KIT_DIR),
        "voice_dir": str(VOICE_DIR),
        "fonts": {
            "default": DEFAULT_FONT.exists(),
            "display": DISPLAY_FONT.exists(),
        },
    }
