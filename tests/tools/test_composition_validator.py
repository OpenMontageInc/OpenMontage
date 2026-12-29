"""Tests for CompositionValidator timeline ordering, overlap, and gap checks."""

from __future__ import annotations

import json
from pathlib import Path

from tools.analysis.composition_validator import CompositionValidator


def _write_comp(tmp_path: Path, cuts: list[dict]) -> Path:
    comp_path = tmp_path / "composition.json"
    comp_path.write_text(json.dumps({"cuts": cuts}), encoding="utf-8")
    return comp_path


def test_contiguous_and_frame_rounded_cuts_pass(tmp_path):
    comp = _write_comp(tmp_path, [
        {"id": "c1", "in_seconds": 0.0, "out_seconds": 1.333},
        {"id": "c2", "in_seconds": 1.3335, "out_seconds": 4.0},
        {"id": "c3", "in_seconds": 4.0, "out_seconds": 6.0},
    ])
    res = CompositionValidator().execute({
        "composition_path": str(comp),
        "assets_root": str(tmp_path),
    })
    assert res.success, res.error
    assert res.data["errors"] == []
    assert not any("Gap" in w for w in res.data["warnings"])


def test_overlapping_cuts_fail_validation(tmp_path):
    comp = _write_comp(tmp_path, [
        {"id": "c1", "in_seconds": 0.0, "out_seconds": 5.0},
        {"id": "c2", "in_seconds": 3.5, "out_seconds": 8.0},
    ])
    res = CompositionValidator().execute({
        "composition_path": str(comp),
        "assets_root": str(tmp_path),
    })
    assert not res.success
    assert any("overlaps" in err and "c2" in err and "c1" in err for err in res.data["errors"])


def test_nested_cut_still_flags_overlap_with_later_cut(tmp_path):
    comp = _write_comp(tmp_path, [
        {"id": "outer", "in_seconds": 0.0, "out_seconds": 10.0},
        {"id": "inner", "in_seconds": 2.0, "out_seconds": 4.0},
        {"id": "later", "in_seconds": 5.0, "out_seconds": 8.0},
    ])
    res = CompositionValidator().execute({
        "composition_path": str(comp),
        "assets_root": str(tmp_path),
    })
    assert not res.success
    overlap_errors = [e for e in res.data["errors"] if "overlaps" in e]
    assert len(overlap_errors) == 2
    assert any("inner" in e for e in overlap_errors)
    assert any("later" in e for e in overlap_errors)


def test_negative_in_seconds_fails_validation(tmp_path):
    comp = _write_comp(tmp_path, [
        {"id": "neg", "in_seconds": -1.0, "out_seconds": 2.0},
    ])
    res = CompositionValidator().execute({
        "composition_path": str(comp),
        "assets_root": str(tmp_path),
    })
    assert not res.success
    assert any("in_seconds" in err and ">= 0" in err for err in res.data["errors"])


def test_timeline_gap_emits_warning_without_failing(tmp_path):
    comp = _write_comp(tmp_path, [
        {"id": "c1", "in_seconds": 0.0, "out_seconds": 3.0},
        {"id": "c2", "in_seconds": 5.0, "out_seconds": 8.0},
    ])
    res = CompositionValidator().execute({
        "composition_path": str(comp),
        "assets_root": str(tmp_path),
    })
    assert res.success, res.error
    assert any("Gap of 2.00s" in w and "c1" in w and "c2" in w for w in res.data["warnings"])
