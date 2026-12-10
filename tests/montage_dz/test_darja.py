"""Darja correctness: the studio's single most important language guarantee."""

from __future__ import annotations

import pytest

from montage_dz import darja


@pytest.mark.parametrize(
    "msa,expected",
    [
        ("هذا المنتج رائع جداً", "هاد المنتوج يخلع بزاف"),
        ("سوف أريد أن أشتريه الآن", "راح نبغي أن أشتريه درك"),
        ("لماذا هذا غالي؟", "علاش هاد غالي؟"),
        ("الذي يعجبني هو السعر", "لي يعجبني هو السومة"),
        ("البيت كبير أيضاً", "الدار كبير تانيت"),
        ("المنزل جميل لكن بعيد", "الدار مليح بصح بعيد"),
    ],
)
def test_msa_is_rewritten_to_darja(msa, expected):
    assert darja.to_darja(msa) == expected


def test_darja_rewrite_is_idempotent():
    once = darja.to_darja("هذا الشي جميل جداً")
    twice = darja.to_darja(once)
    assert once == twice


def test_report_lists_every_replacement():
    report = darja.to_darja("هذا المنتج جيد جداً", keep_report=True)
    assert isinstance(report, darja.DarjaReport)
    pairs = dict(report.replacements)
    assert pairs["هذا"] == "هاد"
    assert pairs["جداً"] == "بزاف"
    assert pairs.get("منتج") == "منتوج"
    assert report.darja_score > 0.6


def test_lint_flags_remaining_msa():
    lint = darja.lint_script(["ينبغي أن نشتري هذا المنتج", "هذا المنتوج يخدم بزاف"])
    assert lint["msa_lines"], "a line with ينبغي must be flagged"
    assert lint["darja_score"] > 0


@pytest.mark.parametrize(
    "digits,spoken",
    [
        ("2500 دج", "ألفين وخمسمية دينار"),
        ("850 دج", "تمنية وخمسين دينار"),
        ("12500 دج", "اثناش ألف وخمسمية دينار"),
        ("7000 دج", "سبعة آلاف دينار"),
    ],
)
def test_prices_are_spoken_in_darja_words(digits, spoken):
    assert darja.speakable(digits) == spoken


def test_percentage_and_counts_are_spoken():
    spoken = darja.speakable("30% تخفيض و 3 أيام")
    assert "بالميّة" in spoken
    assert "ثلاثة أيام" in spoken
    assert "30" not in spoken


def test_arabic_indic_digits_are_normalized():
    assert "ألفين" in darja.speakable("٢٥٠٠ دج")


def test_speakable_keeps_brand_words():
    # Latin brand tokens must survive untouched.
    out = darja.speakable("UNIQUE 2500 دج")
    assert "UNIQUE" in out


def test_written_msa_connectives_are_flagged():
    """Regression: a rendered hook opened with "لهذا" and passed every check."""
    for phrase in ("لهذا", "لذلك", "حيث", "بينما"):
        assert darja.find_msa_markers(f"{phrase} العائلات راهم يشريو"), phrase
    assert darja.find_msa_markers("العائلات كامل راهم يوصيو بيه — وعلاش؟") == []
