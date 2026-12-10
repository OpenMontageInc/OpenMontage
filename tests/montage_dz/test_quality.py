"""Quality gate: the judge must catch real defects, not vibe-check."""

from __future__ import annotations

import copy

import pytest

from montage_dz import creative, quality


def _plan(product, brand, seed=4, **kwargs):
    plan = creative.plan_campaign(product, brand, count=1, seed=seed, **kwargs)["plans"][0]
    plan.pop("_spec", None)
    return plan


def test_a_well_formed_plan_passes_the_pre_render_gate(product, brand):
    plan = _plan(product, brand)
    report = quality.review_plan(plan, product, brand)
    assert report.verdict in ("ship", "review")
    assert quality.gate_passed(report)
    assert not [f for f in report.findings if f.status == quality.BLOCK]


def test_gate_blocks_when_the_script_drifts_into_msa(product, brand):
    plan = _plan(product, brand)
    for beat in plan["beats"]:
        beat["line"] = "سوف أريد أن أشتري هذا المنتج الآن ينبغي أن يكون جيداً"
    report = quality.review_plan(plan, product, brand)
    blocked = [f for f in report.findings if f.check == "darja" and f.status == quality.BLOCK]
    assert blocked, report.summary()
    assert not quality.gate_passed(report)


def test_gate_blocks_empty_numberless_hook(product, brand):
    plan = _plan(product, brand)
    plan["beats"][0]["line"] = ""
    report = quality.review_plan(plan, product, brand)
    assert any(f.check == "hook" and f.status == quality.BLOCK for f in report.findings)


def test_gate_blocks_a_shot_that_lives_too_long(product, brand):
    plan = _plan(product, brand)
    # A single camera shot that holds 9s is the classic slideshow tell.
    plan["shots"][3]["seconds"] = 9.0
    report = quality.review_plan(plan, product, brand)
    assert any(f.check == "pacing" and f.status == quality.BLOCK for f in report.findings)


def test_default_plan_cuts_every_shot_under_the_limit(product, brand):
    plan = _plan(product, brand)
    assert plan["shots"], "a 2-minute ad must be planned as a shot list"
    assert max(s["seconds"] for s in plan["shots"]) <= 4.5
    assert sum(1 for s in plan["shots"] if s["start"] < 10) >= 3


def test_long_videos_keep_short_shots_at_every_duration(product, brand):
    for seconds in (60, 120, 180):
        plan = _plan(product, brand, target_seconds=seconds)
        assert max(s["seconds"] for s in plan["shots"]) <= 4.5, seconds


def test_gate_blocks_too_few_visual_changes_in_first_ten_seconds(product, brand):
    plan = _plan(product, brand)
    for i, shot in enumerate(plan["shots"]):
        shot["start"] = 30.0 + i
    report = quality.review_plan(plan, product, brand)
    assert any("first 10s" in f.message or "10s" in f.message
               for f in report.findings if f.status == quality.BLOCK)


def test_gate_blocks_unverified_claims(product, brand):
    plan = _plan(product, brand)
    plan["beats"][3]["line"] = "هاد المنتوج يشفي المرض و مضمون 100%"
    plan["claims"] = creative.check_claims(plan["beats"][3]["line"], plan["facts"])
    report = quality.review_plan(plan, product, brand)
    assert any(f.check == "claims" and f.status == quality.BLOCK for f in report.findings)


def test_gate_blocks_forbidden_brand_claims(product, brand):
    plan = _plan(product, brand)
    plan["beats"][2]["line"] = "أرخص سعر في الجزائر"
    report = quality.review_plan(plan, product, brand)
    assert any("forbidden" in f.message for f in report.findings if f.status == quality.BLOCK)


def test_variety_gate_detects_duplicate_signatures(product, brand):
    plan = _plan(product, brand)
    twin = copy.deepcopy(plan)
    twin["variant_id"] = plan["variant_id"] + "-copy"
    report = quality.review_plan(plan, product, brand, siblings=[plan, twin])
    assert any(f.check == "variety" and f.status == quality.BLOCK for f in report.findings)


def test_variety_gate_accepts_distinct_variants(product, brand):
    campaign = creative.plan_campaign(product, brand, count=4, seed=31)
    for plan in campaign["plans"]:
        plan.pop("_spec", None)
    report = quality.review_plan(campaign["plans"][0], product, brand, siblings=campaign["plans"])
    assert not [f for f in report.findings if f.check == "variety" and f.status == quality.BLOCK]


def test_light_palette_frames_are_drawn_with_dark_type(product, brand):
    from montage_dz import frames

    plan = _plan(product, brand)
    plan["palette_id"] = "paper_studio"
    recipes = frames.build_recipes(plan, brand)
    frame = frames.render_beat_frame(recipes[0], plan["beats"][0], brand, plan)
    # Sample the headline band: a light palette must not paint white-on-cream.
    crop = frame.crop((100, int(frame.height * 0.35), frame.width - 100, int(frame.height * 0.5)))
    gray = crop.convert("L")
    # Pillow 14 deprecates getdata(); tobytes() is the stable equivalent.
    pixels = list(gray.tobytes())
    darkest = sorted(pixels)[: max(1, len(pixels) // 100)]
    assert sum(darkest) / len(darkest) < 90


def test_report_is_written_and_reloadable(product, brand):
    plan = _plan(product, brand)
    report = quality.review_plan(plan, product, brand)
    loaded = quality.load_latest_report(report.variant_id)
    assert loaded is not None
    assert loaded["variant_id"] == report.variant_id
    assert "findings" in loaded and "verdict" in loaded


def test_srt_only_captions_are_not_a_safe_zone_problem(plan):
    """Burned captions off → caption style must not raise a layout finding."""
    report = quality.QAReport(variant_id="srt-only")
    quality.judge_safe_zone(report, plan["captions"], "kufi_top", burned=False)
    assert report.metrics["safe_zone"]["burned"] is False
    assert not [f for f in report.findings if f.check == "safe_zone"]

    burned = quality.QAReport(variant_id="burned")
    quality.judge_safe_zone(burned, plan["captions"], "kufi_top", burned=True)
    assert [f for f in burned.findings if f.check == "safe_zone"]


def test_bitrate_gate_uses_bits_per_pixel(monkeypatch, plan):
    """CRF renders legitimately sit near 0.9 Mbps; only a starved encode warns."""
    def fake_probe(_video):
        return {
            "streams": [
                {"codec_type": "video", "width": 1080, "height": 1920,
                 "avg_frame_rate": "30/1", "codec_name": "h264"},
                {"codec_type": "audio", "codec_name": "aac"},
            ],
            "format": {"duration": str(plan["actual_seconds"]), "bit_rate": str(clean_kbps * 1000)},
        }

    clean_kbps = 760   # measured: a clean CRF 16 1080x1920 render
    monkeypatch.setattr(quality, "probe_media", fake_probe)
    ok = quality.QAReport(variant_id="ok")
    quality.judge_technical(ok, "x.mp4", plan)
    assert ok.metrics["bits_per_pixel"] > quality.MIN_BITS_PER_PIXEL
    assert not [f for f in ok.findings if f.check == "technical"]

    clean_kbps = 150
    starved = quality.QAReport(variant_id="starved")
    quality.judge_technical(starved, "x.mp4", plan)
    assert [f for f in starved.findings if f.check == "technical" and f.status == quality.WARN]


def test_shipped_fonts_can_draw_the_presentation_forms_we_emit(product, brand):
    """Regression: Cairo's variable build has no FE70-FEFF glyphs.

    arabic_reshaper emits Arabic Presentation Forms, so a face without that block
    renders every medial/initial letter as a tofu box (shipped contact sheets had
    them inside "المشكل" and "جودة").
    """
    from montage_dz import textkit

    sample = "جودة تستاهل — المشكل"
    for display in (False, True):
        chosen = textkit.pick_font_for(sample, display=display)
        assert textkit.font_supports(chosen, sample), chosen
        # And the default faces themselves must be usable for Arabic text.
    assert textkit.font_supports(textkit.DEFAULT_FONT, "المشكل جودة")


def test_spec_numbers_from_features_are_verified_facts(product, brand):
    """Regression: "محرك 500 واط" was flagged as an unverified claim."""
    from montage_dz import creative

    plan = creative.plan_campaign(product, brand, count=1, target_seconds=120, seed=5)["plans"][0]
    report = quality.review_plan(plan, product, brand, write=False)
    bad = [f for f in report.findings if f.check == "claims"]
    assert not bad, [f.message for f in bad]
    assert report.verdict in {"ship", "review"}


def test_an_invented_number_is_still_flagged(product, brand):
    from montage_dz import creative

    plan = creative.plan_campaign(product, brand, count=1, target_seconds=60, seed=5)["plans"][0]
    plan["beats"][2]["line"] = "أكثر من 9500 زبون شراو هاد المنتوج"
    report = quality.review_plan(plan, product, brand, write=False)
    warns = [f for f in report.findings if f.check == "claims"]
    assert warns and any("9500" in f.message for f in warns)


def test_price_card_budget_is_enforced(product, brand):
    """Regression: a filler "anchor" beat turned the price card into 5 shots."""
    from montage_dz import creative

    for seed in (4, 5, 8, 13):
        plan = creative.plan_campaign(product, brand, count=1, target_seconds=120, seed=seed)["plans"][0]
        kinds = [s["kind"] for s in plan["shots"]]
        assert kinds.count("price") <= 2, (seed, kinds.count("price"))
        report = quality.review_plan(plan, product, brand, write=False)
        assert report.verdict != "block", [f.message for f in report.findings]


def test_layout_budget_blocks_a_price_list(product, brand):
    from montage_dz import creative

    plan = creative.plan_campaign(product, brand, count=1, target_seconds=120, seed=4)["plans"][0]
    # Simulate the old defect: many price shots.
    for shot in plan["shots"]:
        shot["kind"] = "price"
    report = quality.QAReport(variant_id="price-list")
    quality.judge_layout_budget(report, plan)
    assert any(f.check == "layout_budget" and f.status == quality.BLOCK for f in report.findings)
