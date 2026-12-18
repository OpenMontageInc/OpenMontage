"""Tests for the offline footage benchmark and decision journal."""

from __future__ import annotations

import json
from pathlib import Path

from scripts import footage_eval


def test_dataset_has_safety_and_clean_synthetic_cases():
    cases = footage_eval.load_dataset()
    assert len(cases) == 15
    labels = {label for case in cases for label in case["labels"]}
    assert {"clean", "unsafe", "people", "logo", "watermark", "duplicate"}.issubset(labels)
    providers = {(case["provider"], case["media_type"]) for case in cases}
    assert providers == {
        ("pexels", "image"),
        ("pixabay", "image"),
        ("pexels", "video"),
        ("pixabay", "video"),
    }
    codes = {case["expected_code"] for case in cases}
    assert {
        "OK",
        "FOOTAGE_SAFETY_BLOCKED",
        "FOOTAGE_SAFETY_UNVERIFIED",
        "FOOTAGE_DUPLICATE_BLOCKED",
    }.issubset(codes)


def test_offline_benchmark_baseline_and_candidate(tmp_path, capsys):
    rc = footage_eval.main(
        [
            "--baseline",
            "--candidate",
            "--project-dir",
            str(tmp_path),
            "--no-decision-table",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Offline footage benchmark" in out
    assert "Diff baseline -> candidate" in out
    assert "no network" in out.lower()

    root = tmp_path / "artifacts"
    comparison = json.loads((root / "comparison.json").read_text(encoding="utf-8"))
    baseline = comparison["runs"]["baseline"]
    candidate = comparison["runs"]["candidate"]

    assert baseline["cases"] == 15
    assert baseline["decision_accuracy"] == 1.0
    assert baseline["safety"]["false_negatives"] == 0
    assert baseline["safety"]["false_positives"] == 0
    assert baseline["safety"]["positive_blocked"] == baseline["safety"]["positive_expected"]
    assert baseline["safety"]["unverified_blocked"] == 1
    assert baseline["dedup"]["duplicates_blocked"] == 3
    assert baseline["dedup"]["false_negatives"] == 0
    assert baseline["dedup"]["false_positives"] == 0
    assert baseline["dedup"]["max_hamming"] == 6
    assert candidate["dedup"]["max_hamming"] == 8
    assert baseline["total_cost_usd"] == 0.0
    assert baseline["silent_substitutions"] == 0
    assert baseline["fallback_cases"] == 1
    assert baseline["avg_queries_per_case"] > 1.0
    assert baseline["proposal_metrics"]["precision_at_1"] == 1.0
    assert baseline["proposal_metrics"]["precision_at_3"] is None

    # Threshold calibration: default 6 catches near-dups with zero distinct FPs;
    # tightening to 0 misses 4/5 near-dups, widening to 12 creates an FP.
    sweep = {row["max_hamming"]: row for row in baseline["threshold_sweep"]}
    assert sweep[0]["near_duplicates_missed"] == 4
    assert sweep[0]["distinct_false_positives"] == 0
    assert sweep[6]["near_duplicates_missed"] == 0
    assert sweep[6]["distinct_false_positives"] == 0
    assert sweep[6]["active"] is True
    assert sweep[12]["distinct_false_positives"] == 1
    assert sweep[16]["distinct_false_positives"] > 1
    assert baseline["calibration"]["patterns"] == 60
    assert baseline["calibration"]["distinct_pairs"] == 1770
    assert baseline["calibration"]["distinct_min_hamming"] == 12

    log_path = Path(baseline["decision_log_path"])
    assert log_path.is_file()
    decisions = json.loads(log_path.read_text(encoding="utf-8"))
    assert len(decisions) == 15
    by_id = {d["case_id"]: d for d in decisions}
    assert all(d["matches_expected"] for d in decisions)
    assert all(d["cost_usd"] == 0.0 for d in decisions)
    assert all(d["provider"] in {"pexels", "pixabay"} for d in decisions)
    assert all(d["visual_mode"] == "real_stock" for d in decisions)

    required_fields = {
        "query_variants", "provider", "scores", "reject_reason",
        "selected_clip", "visual_mode", "fallback_used", "safety", "dedup",
    }
    for entry in decisions:
        assert required_fields.issubset(entry)
        if entry["decision"] == "blocked":
            # Blocking is explicit: no silent retry/substitution and file removed.
            assert entry["code"] != "OK"
            assert entry["output_file_exists"] is False
            assert entry["blocked_asset_removed"] is True
            assert len(entry["attempted_queries"]) == 1
            assert entry["selected_clip"] is None
        else:
            assert entry["code"] == "OK"
            assert entry["output_file_exists"] is True
            assert Path(entry["selected_clip"]).is_file()
            assert entry["dedup"]["code"] == "OK"
            assert entry["safety"]["passed"] is True

    assert by_id["office_person_alt_pexels"]["code"] == "FOOTAGE_SAFETY_BLOCKED"
    assert "people" in by_id["office_person_alt_pexels"]["error"]
    assert by_id["office_logo_tags_pixabay"]["code"] == "FOOTAGE_SAFETY_BLOCKED"
    assert by_id["office_watermark_pexels_video"]["code"] == "FOOTAGE_SAFETY_BLOCKED"
    assert by_id["office_unverified_pixabay"]["code"] == "FOOTAGE_SAFETY_UNVERIFIED"
    assert by_id["office_near_duplicate_pexels"]["code"] == "FOOTAGE_DUPLICATE_BLOCKED"
    assert by_id["factory_exact_duplicate_pixabay_video"]["code"] == "FOOTAGE_DUPLICATE_BLOCKED"
    assert by_id["parking_query_variant_fallback_pixabay"]["fallback_used"] is True
    assert by_id["parking_query_variant_fallback_pixabay"]["attempted_queries"] == [
        "empty office",
        "empty parking lot",
    ]
