"""Creative planner: variant diversity, honest claims, Darja-only scripts."""

from __future__ import annotations

import json

import pytest

from montage_dz import creative


def test_five_variants_have_unique_signatures_and_hooks(product, brand):
    campaign = creative.plan_campaign(product, brand, count=5, seed=99)
    assert campaign["variant_count"] == 5
    assert campaign["unique_signatures"] is True
    assert campaign["unique_hooks"] is True


def test_plan_hits_the_requested_duration(product, brand):
    for seconds in (60, 120, 150):
        campaign = creative.plan_campaign(product, brand, count=1, target_seconds=seconds, seed=5)
        plan = campaign["plans"][0]
        total = sum(b["seconds"] for b in plan["beats"])
        assert abs(total - seconds) <= 1.0
        assert abs(plan["actual_seconds"] - seconds) <= 1.0


def test_every_beat_has_a_line_and_a_visual(product, brand):
    plan = creative.plan_campaign(product, brand, count=1, seed=3)["plans"][0]
    for beat in plan["beats"]:
        assert beat["line"].strip()
        assert beat["visual"]["type"]
        assert beat["visual"]["motion"]
        assert beat["seconds"] >= 2.0


def test_script_is_darja_with_no_msa_leftovers(product, brand):
    campaign = creative.plan_campaign(product, brand, count=3, seed=8)
    for plan in campaign["plans"]:
        assert plan["darja"]["msa_lines"] == []
        assert plan["darja"]["darja_score"] >= 0.55


def test_verified_facts_are_the_only_source_of_numbers(product, brand):
    plan = creative.plan_campaign(product, brand, count=1, seed=12)["plans"][0]
    facts = product.fact_map(brand)
    # The price fact is formatted for display, and the spoken variant is words.
    assert facts["price"] == "3.900"
    assert facts["price_words"] == "ثلاثة آلاف وتسعمية"
    assert plan["facts"]["price"] == facts["price"]
    assert plan["claims"] == [] or all(c["verified"] for c in plan["claims"])


def test_claim_checker_flags_invented_promises():
    facts = {"product": "X"}
    findings = creative.check_claims("هاد المنتوج يشفي المرض و مضمون 100%", facts)
    kinds = {f["kind"] for f in findings}
    assert "medical" in kinds
    assert "absolute_guarantee" in kinds


def test_claim_checker_accepts_a_fact_backed_percentage():
    facts = {"offer": "تخفيض 40% هاد السيمانة"}
    findings = creative.check_claims("تخفيض 40% هاد السيمانة", facts)
    assert findings and all(f["verified"] for f in findings)


def test_caption_cues_cover_the_timeline(product, brand):
    plan = creative.plan_campaign(product, brand, count=1, seed=21)["plans"][0]
    cues = plan["captions"]
    assert cues
    assert cues[0]["start"] == pytest.approx(0.0)
    assert cues[-1]["end"] == pytest.approx(plan["actual_seconds"], abs=1.0)
    starts = [c["start"] for c in cues]
    assert starts == sorted(starts)
    for cue in cues:
        assert len(cue["text"].split()) <= 6


def test_archetype_beat_maps_are_valid():
    for arch in creative.archetypes():
        assert arch["beats"], arch["id"]
        roles = [b["role"] for b in arch["beats"]]
        assert roles[0] == "hook", arch["id"]
        assert "cta" in roles, arch["id"]


def test_plan_is_json_serialisable(product, brand):
    plan = creative.plan_campaign(product, brand, count=1, seed=2)["plans"][0]
    plan.pop("_spec", None)
    json.dumps(plan, ensure_ascii=False)


def test_seed_is_reproducible(product, brand):
    a = creative.plan_campaign(product, brand, count=2, seed=77)["plans"]
    b = creative.plan_campaign(product, brand, count=2, seed=77)["plans"]
    for x, y in zip(a, b):
        x.pop("_spec", None)
        y.pop("_spec", None)
    assert [p["voice_over"] for p in a] == [p["voice_over"] for p in b]


def test_long_plans_never_repeat_a_line(product, brand):
    """Regression: a 120s plan said one sentence four times."""
    campaign = creative.plan_campaign(product, brand, count=5, target_seconds=120, seed=21)
    for plan in campaign["plans"]:
        lines = [" ".join(b["line"].split()) for b in plan["beats"]]
        assert len(lines) == len(set(lines)), [
            line for line in lines if lines.count(line) > 1
        ]


def test_countdown_archetype_names_three_distinct_features(product, brand):
    spec = next(
        s for s in creative.choose_variants(product, brand, count=8, seed=3)
        if s.archetype_id == "countdown_list"
    )
    plan = creative.plan_variant(product, brand, spec, target_seconds=120)
    item_lines = [b["line"] for b in plan["beats"] if b["role"].startswith("item_")]
    # The three "reasons" are three different product features, worded apart.
    assert len(item_lines) >= 3
    assert len(set(item_lines)) == len(item_lines), item_lines
    for line in item_lines:
        assert "السبيكر المحمول —" not in line  # never the generic tagline fallback
    assert any("بلوتوث" in line or "بطارية" in line or "مقاوم" in line for line in item_lines)


def test_hook_is_never_a_long_beat(product, brand):
    """Regression: a 120s plan once opened with a 7.5s hook."""
    for seconds in (30, 60, 120, 180):
        plan = creative.plan_campaign(product, brand, count=1, target_seconds=seconds, seed=8)["plans"][0]
        assert plan["beats"][0]["seconds"] <= creative.HOOK_MAX_SECONDS
        assert 0 < plan["beats"][0]["seconds"] < plan["beats"][1]["seconds"]


def test_long_plans_spend_the_seconds_on_new_content(product, brand):
    """Price, CTA and outro appear exactly once even at 180 seconds."""
    for seconds in (90, 120, 180):
        plan = creative.plan_campaign(product, brand, count=1, target_seconds=seconds, seed=13)["plans"][0]
        roles = [b["role"] for b in plan["beats"]]
        assert roles.count("hook") == 1
        assert roles.count("price") == 1
        assert roles.count("cta") == 1
        assert roles.count("outro") == 1
        assert abs(plan["actual_seconds"] - seconds) < 1.5


def test_long_plans_cover_offer_and_order_beats(product, brand):
    """A 2-minute ad has to answer payment/delivery and say how to order."""
    plan = creative.plan_campaign(product, brand, count=1, target_seconds=120, seed=4)["plans"][0]
    roles = {b["role"] for b in plan["beats"]}
    assert {"payment", "delivery_trust"}.issubset(roles)
    assert roles & {"order_1", "order_2", "order_3", "cta"}
    opener = [b["line"] for b in plan["beats"] if b["role"] == "delivery_trust"][0]
    assert not opener.startswith("والتوصيل؟ التوصيل")


def test_beat_pacing_stays_speakable(product, brand):
    for seconds in (60, 120, 180):
        plan = creative.plan_campaign(product, brand, count=1, target_seconds=seconds, seed=17)["plans"][0]
        body = [b["seconds"] for b in plan["beats"][1:]]
        # Rounding across N beats can add a few hundredths to one of them.
        assert max(body) <= creative.SPEAK_MAX_SECONDS + 0.1
