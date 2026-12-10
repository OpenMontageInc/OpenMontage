"""End-to-end local pipeline: intake → plan → gate → render → SRT → report.

Rendering a real MP4 takes ~20-40s for a 12-second cut, so the heavy test is
opt-in via ``MONTAGE_DZ_RENDER_TESTS=1`` and always runs in CI's dedicated job.
The fast tests below still exercise every layer except the encoder.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from montage_dz import creative, frames, quality, render, studio
from montage_dz.render import ffmpeg_bin


def _has_ffmpeg() -> bool:
    try:
        ffmpeg_bin()
        return True
    except Exception:
        return False


needs_ffmpeg = pytest.mark.skipif(not _has_ffmpeg(), reason="ffmpeg not available")
needs_render = pytest.mark.skipif(
    os.environ.get("MONTAGE_DZ_RENDER_TESTS") != "1" or not _has_ffmpeg(),
    reason="set MONTAGE_DZ_RENDER_TESTS=1 to run the encoder",
)


def test_dry_run_produces_plans_and_a_gated_report(product_dir, brand):
    summary = studio.run_product(
        product_dir,
        brand=brand,
        options=studio.JobOptions(variants=2, dry_run=True),
        log=lambda *_: None,
    )
    assert summary["variant_count"] == 2
    assert summary["blocked"] == 0
    job = Path(summary["run_id"])
    job_dir = studio.JOBS_DIR / summary["run_id"]
    plans = json.loads((job_dir / "plans.json").read_text(encoding="utf-8"))
    assert len(plans) == 2
    assert plans[0]["shots"], "plans must include a shot list"
    report = json.loads((job_dir / "run_report.json").read_text(encoding="utf-8"))
    assert report["options"]["dry_run"] is True


def test_contact_sheet_lists_every_shot(plan, brand, tmp_path):
    plan = dict(plan)
    sheet = render.make_contact_sheet(plan, brand, tmp_path / "sheet.png")
    assert Path(sheet).exists()
    assert Path(sheet).stat().st_size > 10_000


def test_render_recipes_cover_the_runtime(plan, brand):
    recipes = frames.build_recipes(plan, brand)
    total = sum(r.seconds for r in recipes)
    assert len(recipes) == len(plan["shots"])
    assert abs(total - plan["actual_seconds"]) < 1.0


def test_srt_is_written_with_rtl_text(plan, tmp_path):
    path = render.write_srt(plan["captions"], tmp_path / "captions.srt")
    text = Path(path).read_text(encoding="utf-8")
    assert "-->" in text
    assert "1" in text.splitlines()[0]
    assert any("\u0600" <= ch <= "\u06FF" for ch in text)


@needs_render
def test_full_render_produces_a_vertical_mp4(product_dir, brand, tmp_path):
    outcome = studio.run_product(
        product_dir,
        brand=brand,
        options=studio.JobOptions(
            variants=1, sample=True, target_seconds=12,
            publish=False, narrate=False, with_voice=False,
        ),
        log=lambda *_: None,
    )
    variant = outcome["variants"][0]
    assert variant["status"] == "ready", variant
    video = Path(variant["video_path"])
    assert video.exists()
    meta = quality.probe_media(video)
    vid = next(s for s in meta["streams"] if s["codec_type"] == "video")
    assert (vid["width"], vid["height"]) == (1080, 1920)
    assert Path(str(video).replace(".mp4", ".srt")).exists()
    qa = json.loads((video.parent / "qa.json").read_text(encoding="utf-8"))
    assert qa["verdict"] in ("ship", "review")
    assert qa["metrics"]["pacing"]["longest_shot_seconds"] <= 4.5


@needs_render
def test_rendered_audio_loudness_lands_on_target(product_dir, brand):
    outcome = studio.run_product(
        product_dir,
        brand=brand,
        options=studio.JobOptions(variants=1, sample=True, target_seconds=10,
                                  publish=False, narrate=False, with_voice=False),
        log=lambda *_: None,
    )
    video = Path(outcome["variants"][0]["video_path"])
    measured = quality.measure_loudness(video)
    integrated = float(measured["input_i"])
    assert -17.0 <= integrated <= -11.5, measured
