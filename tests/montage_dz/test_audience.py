"""Algerian audience monitor + peak-hour scheduler."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import pytest

from montage_dz import audience


def test_baseline_signal_peaks_after_isha():
    signal = audience.baseline_signal()
    evening = signal.weight_at(datetime(2026, 12, 11, 21, 0, tzinfo=audience.DZ_TZ))
    night = signal.weight_at(datetime(2026, 12, 11, 3, 0, tzinfo=audience.DZ_TZ))
    assert evening > night * 5


def test_friday_and_saturday_outrank_monday():
    signal = audience.baseline_signal()
    friday = signal.day_weights["fri"]
    monday = signal.day_weights["mon"]
    assert friday > monday


def test_scheduler_prefers_evening_slots():
    plan = audience.plan_schedule(3, days=audience.next_days(3), product_slug="speaker")
    scheduled = [p for p in plan if p["status"] == "scheduled"]
    assert len(scheduled) == 3
    hours = [int(p["slot"]["start"].split(":")[0]) for p in scheduled]
    assert all(h >= 14 for h in hours), hours


def test_scheduler_never_posts_in_the_dead_zone():
    plan = audience.plan_schedule(6, days=audience.next_days(4), product_slug="speaker")
    for item in plan:
        if item["status"] != "scheduled":
            continue
        hour = int(item["slot"]["start"].split(":")[0])
        assert not (1 <= hour <= 5), item


def test_minimum_gap_is_respected():
    plan = audience.plan_schedule(2, days=audience.next_days(1), product_slug="speaker")
    slots = [p["slot"] for p in plan if p["status"] == "scheduled"]
    if len(slots) == 2:
        a = audience.PostingSlot(**{k: slots[0][k] for k in ("date", "start", "end", "window_id", "label", "score", "reason")}).start_dt()
        b = audience.PostingSlot(**{k: slots[1][k] for k in ("date", "start", "end", "window_id", "label", "score", "reason")}).start_dt()
        assert abs((a - b).total_seconds()) >= 180 * 60


def test_daily_cap_is_enforced():
    plan = audience.plan_schedule(12, days=audience.next_days(1), product_slug="speaker")
    scheduled = [p for p in plan if p["status"] == "scheduled"]
    assert len(scheduled) <= 3
    unscheduled = [p for p in plan if p["status"] == "unscheduled"]
    assert unscheduled, "saturated days must report unscheduled rather than posting at a dead hour"


def test_schedule_reports_utc_and_local():
    plan = audience.plan_schedule(1, days=[date(2026, 12, 11)], product_slug="speaker")
    slot = plan[0]["slot"]
    assert slot["date"] == "2026-12-11"
    assert slot["utc"].endswith("+00:00")
    # Friday 21:00 Algiers == 20:00 UTC (opaque about DST, which Algeria dropped).
    assert slot["utc"].startswith(f"2026-12-11T{int(slot['start'][:2]) - 1:02d}")


def test_avoid_windows_are_detected():
    timing = audience._load_timing()
    blocked = datetime(2026, 12, 11, 3, 0, tzinfo=audience.DZ_TZ)
    assert audience.is_avoided(blocked, timing) is not None
    allowed = datetime(2026, 12, 11, 21, 0, tzinfo=audience.DZ_TZ)
    assert audience.is_avoided(allowed, timing) is None


def test_observed_analytics_shift_the_signal(data_root):
    # Say the account's own viewers peak at 23:00 rather than 21:00.
    payload = {"hours": {str(h): v for h, v in {
        17: 20, 18: 30, 19: 40, 20: 60, 21: 70, 22: 85, 23: 100, 0: 15,
    }.items()}}
    (data_root / "analytics" / "viewers.json").write_text(json.dumps(payload), encoding="utf-8")
    signal = audience.build_signal(analytics_dir=data_root / "analytics")
    assert "observed" in signal.source
    assert signal.hour_weights[23] > signal.hour_weights[21]


def test_ramadan_shift_moves_evening_slots(monkeypatch):
    monkeypatch.setenv("MONTAGE_DZ_RAMADAN_START", "2027-02-18")
    monkeypatch.setenv("MONTAGE_DZ_RAMADAN_END", "2027-03-19")
    plan = audience.plan_schedule(1, days=[date(2027, 2, 20)], product_slug="speaker")
    slot = plan[0]["slot"]
    assert int(slot["start"].split(":")[0]) >= 20
    assert "Ramadan" in slot["reason"]


def test_forced_slot_is_honored(monkeypatch):
    plan = audience.plan_schedule(1, days=[date(2026, 12, 12)], product_slug="speaker", forced_slot="18:45")
    assert plan[0]["slot"]["start"] == "18:45"
    assert plan[0]["slot"]["window_id"] == "forced"


def test_placeholder_slug_is_rejected():
    """A publish record must never carry a made-up slug like "product"."""
    with pytest.raises(ValueError, match="product_slug"):
        audience.plan_schedule(1, days=[date(2026, 12, 11)])


def test_daily_report_names_real_products(product_dir, brand):
    from montage_dz import studio

    report = studio.run_daily(
        products=[str(product_dir)],
        per_product=1,
        options=studio.JobOptions(variants=1, dry_run=True),
        log=lambda *_: None,
    )
    assert report["product_slugs"] == [product_dir.name]
    assert report["products"][0]["slug"] == product_dir.name
    assert report["products"][0]["run_id"]
    assert report["runs"][0]["job_dir"]
