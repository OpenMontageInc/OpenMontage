"""Tests for tools.analysis.title_scorer."""

from __future__ import annotations

import unicodedata

from tools.analysis.title_scorer import TitleScorer, score_title
from tools.base_tool import ToolRuntime
from tools.tool_registry import registry


def _assert_formula(res: dict) -> None:
    expected = max(0, min(100, 100 - 14 * len(res["issues"]) + 4 * len(res["good"])))
    assert res["score"] == expected


def test_score_title_length_checks_and_mobile_preview() -> None:
    # > 100 chars: hard issue
    long_title = "Bí quyết làm cơm chiên dương châu giòn rụm vàng ươm trong 5 phút tại nhà cho cả gia đình cùng thưởng thức mỗi ngày"
    assert len(long_title) > 100
    res_hard = score_title(long_title, language="vi")
    assert res_hard["char_count"] == len(long_title)
    assert res_hard["mobile_preview"] == long_title[:40]
    assert any("too-long" in issue for issue in res_hard["issues"])
    _assert_formula(res_hard)

    # 61..100 chars: desktop truncation warning/issue
    mid_title = "Bí quyết làm cơm chiên dương châu 3 bước cực giòn tại nhà hôm nay"
    assert 60 < len(mid_title) <= 100
    res_mid = score_title(mid_title, language="vi")
    assert res_mid["char_count"] == len(mid_title)
    assert res_mid["mobile_preview"] == mid_title[:40]
    assert res_mid["warnings"] or res_mid["issues"]
    _assert_formula(res_mid)

    # <= 60 chars: fits desktop & mobile cleanly
    short_title = "Bí quyết cơm chiên trứng giòn 5 phút?"
    assert len(short_title) <= 60
    res_short = score_title(short_title, language="vi")
    assert res_short["char_count"] == len(short_title)
    assert res_short["mobile_preview"] == short_title[:40]
    _assert_formula(res_short)


def test_score_title_shouting_ignores_short_acronyms() -> None:
    # > 2 ALL-CAPS words with len > 2 -> shouting issue
    shout = score_title("CÁCH LÀM CƠM CHIÊN GIÒN TRONG 5 PHÚT", language="vi")
    assert any("shouting" in issue for issue in shout["issues"])
    _assert_formula(shout)

    # Short acronyms "AI" / "3D" (len == 2) must NOT trigger shouting
    acronyms = score_title("Bí mật AI và 3D giúp dựng phim trong 5 phút?", language="vi")
    assert not any("shouting" in issue for issue in acronyms["issues"])
    _assert_formula(acronyms)

    # Two ALL-CAPS words > 2 chars + short acronyms "AI" / "3D" -> still <= 2, no shouting
    borderline = score_title("AI và 3D tạo PHIM NGẮN trong 5 phút", language="vi")
    assert not any("shouting" in issue for issue in borderline["issues"])
    _assert_formula(borderline)


def test_score_title_thumbnail_pairing_rules() -> None:
    base_title = "Bí quyết trứng vàng ươm thơm ngon cho bữa sáng"

    # > 3 words on thumbnail -> thumb-length issue
    res_thumb_long = score_title(
        base_title, thumbnail_text="QUÁ NGON KHÔNG THỂ TIN", language="vi"
    )
    assert any("thumb-length" in issue for issue in res_thumb_long["issues"])
    _assert_formula(res_thumb_long)

    # 0 shared content words -> clean complement, no duplicate warning/issue
    res_clean = score_title(base_title, thumbnail_text="SIÊU GIÒN", language="vi")
    assert not any("duplicate" in w for w in res_clean["warnings"])
    assert not any("duplicate" in i for i in res_clean["issues"])
    _assert_formula(res_clean)

    # Exactly 1 shared content word ("trứng") -> warning only, NO -14 penalty
    res_one = score_title(base_title, thumbnail_text="TRỨNG GIÒN", language="vi")
    assert any("duplicate" in w for w in res_one["warnings"])
    assert not any("duplicate" in i for i in res_one["issues"])
    assert len(res_one["issues"]) == len(res_clean["issues"])
    _assert_formula(res_one)

    # >= 2 shared content words ("trứng", "vàng") -> issue (-14 penalty)
    res_two = score_title(base_title, thumbnail_text="TRỨNG VÀNG GIÒN", language="vi")
    assert any("duplicate" in i for i in res_two["issues"])
    assert len(res_two["issues"]) == len(res_one["issues"]) + 1
    assert res_two["score"] < res_one["score"]
    _assert_formula(res_two)

    # Verify exact -14 delta when score is not clamped at 100
    unclamped_title = "Những điều bạn chưa biết về trứng vàng ươm thơm ngon cho bữa sáng hôm nay"
    u_one = score_title(unclamped_title, thumbnail_text="TRỨNG GIÒN", language="vi")
    u_two = score_title(unclamped_title, thumbnail_text="TRỨNG VÀNG GIÒN", language="vi")
    assert u_two["score"] == u_one["score"] - 14
    _assert_formula(u_one)
    _assert_formula(u_two)


def test_score_title_unicode_nfc_nfd_and_empty_string() -> None:
    nfc = "3 lỗi cơm chiên trứng khiến chảo bị dính?"
    nfd = unicodedata.normalize("NFD", nfc)
    assert nfc != nfd

    res_nfc = score_title(nfc, thumbnail_text=unicodedata.normalize("NFC", "GIÒN RỤM"), language="auto")
    res_nfd = score_title(nfd, thumbnail_text=unicodedata.normalize("NFD", "GIÒN RỤM"), language="auto")
    assert res_nfc == res_nfd
    _assert_formula(res_nfc)

    res_empty = score_title("", language="auto")
    assert res_empty["char_count"] == 0
    assert res_empty["mobile_preview"] == ""
    assert res_empty["issues"]
    _assert_formula(res_empty)


def test_title_scorer_tool_registered_in_registry() -> None:
    registry.discover()
    tool = registry.get("title_scorer")
    assert tool is not None
    assert isinstance(tool, TitleScorer)
    assert tool.name == "title_scorer"
    assert tool.capability == "analysis"
    assert tool.provider == "local"
    assert tool.runtime == ToolRuntime.LOCAL
    assert tool.agent_skills == []

    single = tool.execute(
        {
            "title": "3 bước làm cơm chiên giòn trong 5 phút?",
            "thumbnail_text": "SIÊU TỐC",
            "language": "vi",
        }
    )
    assert single.success is True
    assert single.cost_usd == 0.0
    _assert_formula(single.data)

    batch = tool.execute(
        {
            "titles": [
                "3 bước làm cơm chiên giòn trong 5 phút?",
                "NHỮNG ĐIỀU TUYỆT VỜI BẠN SẼ KHÔNG TIN ĐƯỢC TRONG VIDEO NÀY",
            ],
            "thumbnail_text": "CỰC DỄ",
            "language": "vi",
        }
    )
    assert batch.success is True
    assert batch.data["count"] == 2
    assert batch.data["results"][0]["score"] > batch.data["results"][1]["score"]

    invalid_lang = tool.execute({"title": "Test", "language": "fr"})
    assert invalid_lang.success is False
    missing_title = tool.execute({})
    assert missing_title.success is False
