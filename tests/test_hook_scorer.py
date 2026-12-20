"""Tests for tools.analysis.hook_scorer and 20-hook Vietnamese golden fixture."""

from __future__ import annotations

import json
import statistics
import unicodedata
from pathlib import Path

from tools.analysis.hook_scorer import HookScorer, score_hook
from tools.tool_registry import registry


FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "vietnamese_hooks_golden.json"


def test_score_hook_golden_fixture_ranking() -> None:
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    items = payload["hooks"]
    assert len(items) == 20

    by_label: dict[str, list[int]] = {"strong": [], "workable": [], "weak": []}
    for item in items:
        res = score_hook(item["hook"], language="vi")
        by_label[item["label"]].append(res["score"])
        if item["label"] == "strong":
            assert res["verdict"] == "STRONG", f"{item['id']} got {res}"
            assert res["score"] >= 72, f"{item['id']} score {res['score']} < 72"
        elif item["label"] == "workable":
            assert 55 <= res["score"] <= 71, f"{item['id']} score {res['score']} outside 55..71"
            assert res["verdict"] == "WORKABLE", f"{item['id']} got {res}"
        elif item["label"] == "weak":
            assert res["verdict"] == "WEAK", f"{item['id']} got {res}"
            assert res["score"] < 55, f"{item['id']} score {res['score']} >= 55"

    assert len(by_label["strong"]) == 7
    assert len(by_label["workable"]) == 7
    assert len(by_label["weak"]) == 6
    assert min(by_label["strong"]) > max(by_label["weak"])
    assert statistics.mean(by_label["strong"]) > statistics.mean(by_label["workable"])
    assert statistics.mean(by_label["workable"]) > statistics.mean(by_label["weak"])


def test_score_hook_vietnamese_syllable_brevity_band() -> None:
    # Optimal band: 10..28 syllables -> 100
    optimal = " ".join(["bạn"] + ["thử"] * 11)  # 12 syllables
    res_opt = score_hook(optimal, language="vi")
    assert res_opt["unit_type"] == "syllables"
    assert res_opt["unit_count"] == 12
    assert res_opt["axes"]["brevity"] == 100

    # Below 10: -11/syllable, floored at 30
    short_7 = "một hai ba bốn năm sáu bảy"  # 7 syllables -> 100 - 33 = 67
    res_short = score_hook(short_7, language="vi")
    assert res_short["unit_count"] == 7
    assert res_short["axes"]["brevity"] == 67

    short_2 = "một hai"  # 2 syllables -> max(30, 100 - 88) = 30
    res_floor_low = score_hook(short_2, language="vi")
    assert res_floor_low["axes"]["brevity"] == 30

    # Above 28: -7/syllable, floored at 10
    long_32 = " ".join(["từ"] * 32)  # 32 syllables -> 100 - 28 = 72
    res_long = score_hook(long_32, language="vi")
    assert res_long["unit_count"] == 32
    assert res_long["axes"]["brevity"] == 72

    long_45 = " ".join(["từ"] * 45)  # 45 syllables -> max(10, 100 - 119) = 10
    res_floor_high = score_hook(long_45, language="vi")
    assert res_floor_high["axes"]["brevity"] == 10


def test_score_hook_english_word_brevity_and_verdict_formula() -> None:
    hook = "Why did you lose 500 dollars in 3 minutes because of this secret mistake?"
    res = score_hook(hook, language="en")
    assert res["language"] == "en"
    assert res["unit_type"] == "words"
    assert res["unit_count"] == 14
    assert res["axes"]["brevity"] == 100

    axes_values = list(res["axes"].values())
    assert len(axes_values) == 5
    expected_score = round(0.6 * (sum(axes_values) / 5) + 0.4 * min(axes_values))
    assert res["score"] == expected_score
    expected_verdict = (
        "STRONG"
        if expected_score >= 72
        else ("WORKABLE" if expected_score >= 55 else "WEAK")
    )
    assert res["verdict"] == expected_verdict
    assert res["weakest_axis"] in res["axes"]
    assert res["axes"][res["weakest_axis"]] == min(axes_values)


def test_score_hook_edge_cases_review_focus() -> None:
    # Empty and punctuation-only inputs must never raise
    res_empty = score_hook("", language="auto")
    assert res_empty["verdict"] == "WEAK"
    assert res_empty["unit_count"] == 0
    assert 0 <= res_empty["score"] <= 100

    res_punct = score_hook("???", language="auto")
    assert res_punct["verdict"] == "WEAK"
    assert res_punct["unit_count"] == 0

    # NFD-decomposed Vietnamese normalizes to NFC and produces identical results
    mixed = "Bạn mất 3 triệu vì lỗi ChatGPT này?"
    mixed_nfd = unicodedata.normalize("NFD", mixed)
    assert mixed != mixed_nfd

    res_nfc = score_hook(mixed, language="auto")
    res_nfd = score_hook(mixed_nfd, language="auto")
    assert res_nfc["score"] == res_nfd["score"]
    assert res_nfc["axes"] == res_nfd["axes"]

    # Mixed VI+EN detects vi and credits specificity (+22 number) + address (+30 first 6)
    assert res_nfc["language"] == "vi"
    assert res_nfc["unit_type"] == "syllables"
    assert res_nfc["axes"]["specificity"] >= 34 + 22
    assert res_nfc["axes"]["address"] >= 26 + 20 + 30


def test_hook_scorer_tool_registered_in_registry() -> None:
    registry.discover()
    tool = registry.get("hook_scorer")
    assert tool is not None
    assert isinstance(tool, HookScorer)
    assert tool.name == "hook_scorer"
    assert tool.capability == "analysis"
    assert tool.provider == "local"
    assert tool.agent_skills == []

    payload = {
        "hook": "Bạn mất 3 triệu chỉ sau 5 phút vì sự thật ít ai biết về thẻ ngân hàng?",
        "language": "vi",
    }
    res = tool.execute(payload)
    assert res.success is True
    assert res.cost_usd == 0.0
    assert res.data["verdict"] == "STRONG"
    assert res.data["score"] >= 72
    assert isinstance(res.data["matched_formulas"], list)
    assert isinstance(res.data["suggestions"], list)

    batch_res = tool.execute(
        {
            "hooks": [
                "Bạn mất 3 triệu chỉ sau 5 phút vì sự thật ít ai biết về thẻ ngân hàng?",
                "Làm món trứng chiên.",
            ],
            "language": "vi",
        }
    )
    assert batch_res.success is True
    assert len(batch_res.data["results"]) == 2
    assert batch_res.data["results"][0]["score"] > batch_res.data["results"][1]["score"]
